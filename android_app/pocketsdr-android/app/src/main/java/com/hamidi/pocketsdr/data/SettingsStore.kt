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
    val confFile: String = "pocket_board_L1L1_24MHz.conf",
    val signals: Set<String> = setOf("L1CA", "E1B"),
    val outNmea: Boolean = true,
    val outRtcm: Boolean = false,
    val outLog: Boolean = false,
    val outRawIf: Boolean = false,
    val fastAcq: Boolean = true,
    val maxDopplerHz: Double = 5000.0,
    val elMaskDeg: Double = 15.0,
    val pvtIntervalSec: Double = 1.0,
    /**
     * Tracking loop bandwidths (Hz). Pocket SDR defaults are PLL 5, FLL 5/2, DLL 0.25.
     * 20/20/10/0.5 by default: the 24 MHz TCXO of the sdr_board_max2771 drifts by ±15-20 Hz
     * at L1 within ~1 s and the 5 Hz PLL loses lock (see experiments/261003_spectre_canaux).
     */
    val pllBwHz: Double = 20.0,
    val fllWideHz: Double = 20.0,
    val fllNarrowHz: Double = 10.0,
    val dllBwHz: Double = 0.5,
    val keepScreenOn: Boolean = true,
    /** Light theme (default, readable outdoors) or dark instrument theme. */
    val lightTheme: Boolean = true,
    /** Map: only draw / use positions computed with at least this many satellites. */
    val mapMinSats: Int = 5,
    val coordFormat: CoordFormat = CoordFormat.DECIMAL,
    /** Extra receiver options passed verbatim (e.g. "-RFCH L5I:2 -LPF=1:4"). */
    val extraOpt: String = "",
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
            pllBwHz = prefs.getFloat("pllBw", d.pllBwHz.toFloat()).toDouble(),
            fllWideHz = prefs.getFloat("fllW", d.fllWideHz.toFloat()).toDouble(),
            fllNarrowHz = prefs.getFloat("fllN", d.fllNarrowHz.toFloat()).toDouble(),
            dllBwHz = prefs.getFloat("dllBw", d.dllBwHz.toFloat()).toDouble(),
            keepScreenOn = prefs.getBoolean("keepScreenOn", d.keepScreenOn),
            lightTheme = prefs.getBoolean("lightTheme", d.lightTheme),
            mapMinSats = prefs.getInt("mapMinSats", d.mapMinSats),
            coordFormat = runCatching {
                CoordFormat.valueOf(prefs.getString("coordFormat", d.coordFormat.name)!!)
            }.getOrDefault(d.coordFormat),
            extraOpt = prefs.getString("extraOpt", d.extraOpt) ?: d.extraOpt,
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
            .putFloat("pllBw", s.pllBwHz.toFloat())
            .putFloat("fllW", s.fllWideHz.toFloat())
            .putFloat("fllN", s.fllNarrowHz.toFloat())
            .putFloat("dllBw", s.dllBwHz.toFloat())
            .putBoolean("keepScreenOn", s.keepScreenOn)
            .putBoolean("lightTheme", s.lightTheme)
            .putInt("mapMinSats", s.mapMinSats)
            .putString("coordFormat", s.coordFormat.name)
            .putString("extraOpt", s.extraOpt)
            .apply()
    }
}
