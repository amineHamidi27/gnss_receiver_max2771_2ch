// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.data

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

enum class CoordFormat { DECIMAL, DMS }

/** User settings. Defaults follow Pocket SDR defaults (sdr_ch.c, sdr_pvt.c). */
data class AppSettings(
    /** Device config file from assets/conf, "" = keep the configuration stored in the front-end. */
    val confFile: String = "pocket_board_CH1_L1G1B1E1_CH2_LOW_24MHz.conf",
    val signals: Set<String> = setOf("L1CA", "E1B"),
    val outNmea: Boolean = true,
    val outRtcm: Boolean = false,
    val outLog: Boolean = false,
    val outRawIf: Boolean = false,
    val fastAcq: Boolean = true,
    val maxDopplerHz: Double = 5000.0,
    // 5 deg, not Pocket SDR's 15: from one window, the 15 deg mask dropped G10 (7 deg) and G29 (5 deg) and left
    // 4 GPS satellites with GDOP 412 > 30, so every solution was rejected (report 3, capture of 2026-10-12).
    val elMaskDeg: Double = 5.0,
    val pvtIntervalSec: Double = 1.0,
    // Carrier smoothing of the code for the point position (Hatch filter, s; 0 = off). On the capture of
    // 2026-10-12 it cut the 2D spread from 11.3 to 8.1 m (gnss-sdr) and from 25.9 to 5.9 m (own solver).
    val codeSmoothSec: Double = 100.0,
    // Static Kalman filter after the point position (position, velocity, clock drift, per-system bias;
    // pseudorange + phase-rate/Doppler). Off by default: tuned for a STATIONARY receiver only.
    val pvtEkf: Boolean = false,
    // Hatch slope check (code minus carrier drift > 0.40 m/s over 40 s restarts smoothing). Off by default:
    // tuned on two clean captures only, may false-alarm on weak signals (reviewer 2026-10-21).
    val pvtSlipCheck: Boolean = false,
    /**
     * Tracking loop bandwidths (Hz). Pocket SDR defaults are PLL 5, FLL 5/2, DLL 0.25.
     * 20/20/10/0.5 by default: the 24 MHz TCXO of the sdr_board_max2771 drifts by ±15-20 Hz
     * at L1 within ~1 s and the 5 Hz PLL loses lock (see experiments/261003_spectre_canaux).
     */
    val pllBwHz: Double = 20.0,
    val fllWideHz: Double = 20.0,
    val fllNarrowHz: Double = 10.0,
    val dllBwHz: Double = 0.5,
    /** Adapt PLL / FLL bandwidths to the oscillator jitter and C/N0 while running (LoopTuner). */
    val autoLoops: Boolean = false,
    /** Interference mitigation: automatic notch filters on narrowband lines, pulse blanking. */
    val ifmNotch: Boolean = false,
    val ifmBlank: Boolean = false,
    /** Algorithm lab parameters kept for the next starts ("key=value;..."), "" = none. */
    val labParams: String = "",
    val keepScreenOn: Boolean = true,
    /** Light theme (default, readable outdoors) or dark instrument theme. */
    val lightTheme: Boolean = true,
    /** Map: only draw / use positions computed with at least this many satellites. */
    val mapMinSats: Int = 5,
    val coordFormat: CoordFormat = CoordFormat.DECIMAL,
    /** Extra receiver options passed verbatim (e.g. "-RFCH L5I:2 -LPF=1:4"). */
    val extraOpt: String = "",

    // ---- RTK -----------------------------------------------------------------
    /** NTRIP caster. Default: Centipede-RTK, free open network of base stations (France). */
    val rtkCaster: String = "caster.centipede.fr",
    val rtkPort: Int = 2101,
    val rtkUser: String = "centipede",
    val rtkPassword: String = "centipede",
    val rtkMount: String = "",
    /** Send the rover position ($GPGGA) to the caster, required by VRS mountpoints. */
    val rtkSendGga: Boolean = true,
    /** 0 kinematic, 1 static. */
    val rtkMode: Int = 0,
    /** Ambiguity resolution: 0 off, 1 continuous, 2 instantaneous, 3 fix and hold. */
    val rtkArMode: Int = 1,
    /** 1 = L1 only, 2 = multi-frequency. */
    val rtkFreqs: Int = 1,
    val rtkRatio: Double = 3.0,
    /**
     * Experimental per-satellite GPS L2 phase correction (cycles), e.g. "G05=-0.35,G14=0.27";
     * "" = off. Only satellites in the table use L2 (the others L1 only). See rtk_engine.c.
     */
    val rtkL2Corr: String = "",
    /**
     * Position of the L2 antenna (J4) relative to the L1 antenna (J1), East / North / Up in cm.
     * All zero = off. Non-zero replaces the L2 table (see RtkEngine.start and rtk_engine.c).
     */
    val rtkL2AntE: Double = 0.0,
    val rtkL2AntN: Double = 0.0,
    val rtkL2AntU: Double = 0.0,
    /**
     * TDCP cycle-slip detector on the rover phases (slip_tdcp.c): the receiver does not flag its
     * slips (L2 half cycles, slips of weak satellites), which made the false fixes of 2026-10-22.
     */
    val rtkTdcp: Boolean = true,
    /** No FIX output during the first seconds of RTK (float not converged); 0 = off. */
    val rtkFixGuardSec: Double = 60.0,
    /** Experimental: code weighted by C/N0 (fewer false fixes in L1, 2026-10-27 replay); off by default. */
    val rtkCn0Weight: Boolean = false,
    /** No FIX with fewer double-difference ambiguities (2026-10-27: 0.45 m false fix with 6 sats); 0 = off. */
    val rtkMinAmb: Int = 8,
    val rtkSystems: Set<String> = setOf("GPS", "GAL"),
    /** Base position from the RTCM 1005/1006 messages, otherwise the manual values below. */
    val rtkBaseFromRtcm: Boolean = true,
    val rtkBaseLat: Double = 0.0,
    val rtkBaseLon: Double = 0.0,
    val rtkBaseH: Double = 0.0,
    /** Record the solution as an RTKLIB .pos file in the output folder. */
    val rtkLogPos: Boolean = true,
    val rtkTrace: Boolean = false,      // RTKLIB trace level 3: large file, diagnostics only
)

class SettingsStore(context: Context) {
    private val prefs: SharedPreferences =
        context.applicationContext.getSharedPreferences("settings", Context.MODE_PRIVATE)

    private val _settings = MutableStateFlow(load())
    val settings: StateFlow<AppSettings> = _settings.asStateFlow()

    fun update(transform: (AppSettings) -> AppSettings) {
        val s = transform(_settings.value)
        save(s)
        _settings.value = s
    }

    private fun load(): AppSettings {
        val d = AppSettings()
        return AppSettings(
            confFile = prefs.getString("confFile", d.confFile) ?: d.confFile,
            signals = prefs.getStringSet("signals", d.signals)?.toSet() ?: d.signals,
            outNmea = prefs.getBoolean("outNmea", d.outNmea),
            outRtcm = prefs.getBoolean("outRtcm", d.outRtcm),
            outLog = prefs.getBoolean("outLog", d.outLog),
            outRawIf = prefs.getBoolean("outRawIf", d.outRawIf),
            fastAcq = prefs.getBoolean("fastAcq", d.fastAcq),
            maxDopplerHz = prefs.getFloat("maxDop", d.maxDopplerHz.toFloat()).toDouble(),
            elMaskDeg = prefs.getFloat("elMask", d.elMaskDeg.toFloat()).toDouble(),
            pvtIntervalSec = prefs.getFloat("pvtInt", d.pvtIntervalSec.toFloat()).toDouble(),
            codeSmoothSec = prefs.getFloat("codeSmooth", d.codeSmoothSec.toFloat()).toDouble(),
            pvtEkf = prefs.getBoolean("pvtEkf", d.pvtEkf),
            pvtSlipCheck = prefs.getBoolean("pvtSlipCheck", d.pvtSlipCheck),
            pllBwHz = prefs.getFloat("pllBw", d.pllBwHz.toFloat()).toDouble(),
            fllWideHz = prefs.getFloat("fllW", d.fllWideHz.toFloat()).toDouble(),
            fllNarrowHz = prefs.getFloat("fllN", d.fllNarrowHz.toFloat()).toDouble(),
            dllBwHz = prefs.getFloat("dllBw", d.dllBwHz.toFloat()).toDouble(),
            autoLoops = prefs.getBoolean("autoLoops", d.autoLoops),
            ifmNotch = prefs.getBoolean("ifmNotch", d.ifmNotch),
            ifmBlank = prefs.getBoolean("ifmBlank", d.ifmBlank),
            labParams = prefs.getString("labParams", d.labParams) ?: d.labParams,
            keepScreenOn = prefs.getBoolean("keepScreenOn", d.keepScreenOn),
            lightTheme = prefs.getBoolean("lightTheme", d.lightTheme),
            mapMinSats = prefs.getInt("mapMinSats", d.mapMinSats),
            coordFormat = runCatching {
                CoordFormat.valueOf(prefs.getString("coordFormat", d.coordFormat.name)!!)
            }.getOrDefault(d.coordFormat),
            extraOpt = prefs.getString("extraOpt", d.extraOpt) ?: d.extraOpt,
            rtkCaster = prefs.getString("rtkCaster", d.rtkCaster) ?: d.rtkCaster,
            rtkPort = prefs.getInt("rtkPort", d.rtkPort),
            rtkUser = prefs.getString("rtkUser", d.rtkUser) ?: d.rtkUser,
            rtkPassword = prefs.getString("rtkPassword", d.rtkPassword) ?: d.rtkPassword,
            rtkMount = prefs.getString("rtkMount", d.rtkMount) ?: d.rtkMount,
            rtkSendGga = prefs.getBoolean("rtkSendGga", d.rtkSendGga),
            rtkMode = prefs.getInt("rtkMode", d.rtkMode),
            rtkArMode = prefs.getInt("rtkArMode", d.rtkArMode),
            rtkFreqs = prefs.getInt("rtkFreqs", d.rtkFreqs),
            rtkRatio = prefs.getFloat("rtkRatio", d.rtkRatio.toFloat()).toDouble(),
            rtkL2Corr = prefs.getString("rtkL2Corr", d.rtkL2Corr) ?: d.rtkL2Corr,
            rtkL2AntE = java.lang.Double.longBitsToDouble(prefs.getLong("rtkL2AntE", d.rtkL2AntE.toRawBits())),
            rtkL2AntN = java.lang.Double.longBitsToDouble(prefs.getLong("rtkL2AntN", d.rtkL2AntN.toRawBits())),
            rtkL2AntU = java.lang.Double.longBitsToDouble(prefs.getLong("rtkL2AntU", d.rtkL2AntU.toRawBits())),
            rtkTdcp = prefs.getBoolean("rtkTdcp", d.rtkTdcp),
            rtkFixGuardSec = prefs.getFloat("rtkFixGuardSec", d.rtkFixGuardSec.toFloat()).toDouble(),
            rtkCn0Weight = prefs.getBoolean("rtkCn0Weight", d.rtkCn0Weight),
            rtkMinAmb = prefs.getInt("rtkMinAmb", d.rtkMinAmb),
            rtkSystems = prefs.getStringSet("rtkSystems", d.rtkSystems)?.toSet() ?: d.rtkSystems,
            rtkBaseFromRtcm = prefs.getBoolean("rtkBaseFromRtcm", d.rtkBaseFromRtcm),
            rtkBaseLat = java.lang.Double.longBitsToDouble(prefs.getLong("rtkBaseLat", d.rtkBaseLat.toRawBits())),
            rtkBaseLon = java.lang.Double.longBitsToDouble(prefs.getLong("rtkBaseLon", d.rtkBaseLon.toRawBits())),
            rtkBaseH = prefs.getFloat("rtkBaseH", d.rtkBaseH.toFloat()).toDouble(),
            rtkLogPos = prefs.getBoolean("rtkLogPos", d.rtkLogPos),
            rtkTrace = prefs.getBoolean("rtkTrace", d.rtkTrace),
        )
    }

    private fun save(s: AppSettings) {
        prefs.edit()
            .putString("confFile", s.confFile)
            .putStringSet("signals", s.signals)
            .putBoolean("outNmea", s.outNmea)
            .putBoolean("outRtcm", s.outRtcm)
            .putBoolean("outLog", s.outLog)
            .putBoolean("outRawIf", s.outRawIf)
            .putBoolean("fastAcq", s.fastAcq)
            .putFloat("maxDop", s.maxDopplerHz.toFloat())
            .putFloat("elMask", s.elMaskDeg.toFloat())
            .putFloat("pvtInt", s.pvtIntervalSec.toFloat())
            .putFloat("codeSmooth", s.codeSmoothSec.toFloat())
            .putBoolean("pvtEkf", s.pvtEkf)
            .putBoolean("pvtSlipCheck", s.pvtSlipCheck)
            .putFloat("pllBw", s.pllBwHz.toFloat())
            .putFloat("fllW", s.fllWideHz.toFloat())
            .putFloat("fllN", s.fllNarrowHz.toFloat())
            .putFloat("dllBw", s.dllBwHz.toFloat())
            .putBoolean("autoLoops", s.autoLoops)
            .putBoolean("ifmNotch", s.ifmNotch)
            .putBoolean("ifmBlank", s.ifmBlank)
            .putString("labParams", s.labParams)
            .putBoolean("keepScreenOn", s.keepScreenOn)
            .putBoolean("lightTheme", s.lightTheme)
            .putInt("mapMinSats", s.mapMinSats)
            .putString("coordFormat", s.coordFormat.name)
            .putString("extraOpt", s.extraOpt)
            .putString("rtkCaster", s.rtkCaster)
            .putInt("rtkPort", s.rtkPort)
            .putString("rtkUser", s.rtkUser)
            .putString("rtkPassword", s.rtkPassword)
            .putString("rtkMount", s.rtkMount)
            .putBoolean("rtkSendGga", s.rtkSendGga)
            .putInt("rtkMode", s.rtkMode)
            .putInt("rtkArMode", s.rtkArMode)
            .putInt("rtkFreqs", s.rtkFreqs)
            .putFloat("rtkRatio", s.rtkRatio.toFloat())
            .putString("rtkL2Corr", s.rtkL2Corr)
            .putLong("rtkL2AntE", s.rtkL2AntE.toRawBits())
            .putLong("rtkL2AntN", s.rtkL2AntN.toRawBits())
            .putLong("rtkL2AntU", s.rtkL2AntU.toRawBits())
            .putBoolean("rtkTdcp", s.rtkTdcp)
            .putFloat("rtkFixGuardSec", s.rtkFixGuardSec.toFloat())
            .putBoolean("rtkCn0Weight", s.rtkCn0Weight)
            .putInt("rtkMinAmb", s.rtkMinAmb)
            .putStringSet("rtkSystems", s.rtkSystems)
            .putBoolean("rtkBaseFromRtcm", s.rtkBaseFromRtcm)
            .putLong("rtkBaseLat", s.rtkBaseLat.toRawBits())
            .putLong("rtkBaseLon", s.rtkBaseLon.toRawBits())
            .putFloat("rtkBaseH", s.rtkBaseH.toFloat())
            .putBoolean("rtkLogPos", s.rtkLogPos)
            .putBoolean("rtkTrace", s.rtkTrace)
            .apply()
    }
}
