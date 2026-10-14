// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Doppler-based receiver positioning from Iridium IRA frames.
// Based on: Tan et al., "New Method for Positioning Using IRIDIUM Satellite
// Signals of Opportunity", IEEE Access, 2019.
// Reference implementation: iridium-sniffer/doppler_pos.c (alphafox02)
//
// NOT FUNCTIONAL YET (not used for display, see IridiumEngine): solve() assumes a zero
// predicted range rate (no satellite velocity model) and the measured frequency comes from
// the spectrogram bin (~23 kHz at 24 MS/s / 1024) instead of a Hz-level estimate. A real
// solver needs the SV velocity (successive IRA positions), the fine burst frequency
// (demodulator offset) and the Iridium channel plan (41.667 kHz spacing).

package com.hamidi.pocketsdr.core

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.round
import kotlin.math.sin
import kotlin.math.sqrt

data class DopplerMeasurement(
    val satId: Int,
    val satEcef: DoubleArray,   // meters
    val freqHz: Double,         // measured burst centre frequency
    val timestampMs: Long,
)

data class IridiumPositionFix(
    val lat: Double,
    val lon: Double,
    val altM: Double,
    val hdop: Double,
    val nMeasurements: Int,
    val nSatellites: Int,
    val converged: Boolean,
)

/**
 * Collects Doppler measurements from decoded IRA frames and estimates
 * receiver position via iterated weighted least squares.
 *
 * Needs ≥8 measurements from ≥2 satellites; convergence typically takes 5–10 min
 * with open sky. Provide [heightM] for height aiding (improves accuracy).
 */
object IridiumPositionEngine {
    private const val C_LIGHT = 299_792_458.0
    private const val IR_BASE_FREQ = 1_626_270_000.0
    private const val IR_CHANNEL_WIDTH = 31_250.0   // ~31.25 kHz channel spacing
    private const val MIN_MEASUREMENTS = 8
    private const val MIN_SATELLITES = 2
    private const val MAX_ITER = 50
    private const val CONVERGENCE_M = 200.0
    private const val MAX_MEAS = 500
    private const val MAX_MEAS_AGE_MS = 30L * 60 * 1000

    private val measurements = ArrayDeque<DopplerMeasurement>()
    private var heightAidingM = -1.0
    private var lastFix: IridiumPositionFix? = null
    private val satPositions = HashMap<Int, DoubleArray>()  // latest SV ECEF per sat

    fun setHeightAiding(heightM: Double) { heightAidingM = heightM }

    /** Feed a decoded IRA frame with the burst centre frequency. */
    fun addMeasurement(ira: IraPosition, freqHz: Double, timestampMs: Long) {
        if (!ira.isSpaceVehicle) return  // only use SV positions (alt > 100 km)
        val ecef = iraToEcef(ira)
        satPositions[ira.satId] = ecef
        measurements.addLast(DopplerMeasurement(ira.satId, ecef, freqHz, timestampMs))
        while (measurements.size > MAX_MEAS) measurements.removeFirst()
        pruneOld(timestampMs)
    }

    /** Also accept BC-only sat/beam with Doppler when IRA not available. */
    fun addDopplerOnly(satId: Int, freqHz: Double, timestampMs: Long) {
        val ecef = satPositions[satId] ?: return
        measurements.addLast(DopplerMeasurement(satId, ecef, freqHz, timestampMs))
        while (measurements.size > MAX_MEAS) measurements.removeFirst()
    }

    fun getLastFix(): IridiumPositionFix? = lastFix

    fun getTrackedSatellites(): Map<Int, DoubleArray> = satPositions.toMap()

    /** Attempt WLS position solution. Returns null if insufficient data. */
    fun solve(): IridiumPositionFix? {
        pruneOld(System.currentTimeMillis())
        if (measurements.size < MIN_MEASUREMENTS) return null

        val satIds = measurements.map { it.satId }.toSet()
        if (satIds.size < MIN_SATELLITES) return null

        // Initial guess: centre of observed satellite positions projected to surface
        var lat = 0.0; var lon = 0.0
        for (ecef in satPositions.values) {
            val (la, lo) = ecefToLatLon(ecef)
            lat += la; lon += lo
        }
        lat /= satPositions.size; lon /= satPositions.size
        var alt = if (heightAidingM >= 0) heightAidingM else 100.0

        val chanFreqs = estimateChannelFreqs()

        for (iter in 0 until MAX_ITER) {
            val rxEcef = latLonAltToEcef(lat, lon, alt)
            var sumLat = 0.0; var sumLon = 0.0; var sumAlt = 0.0
            var weightSum = 0.0
            var nUsed = 0

            for (m in measurements) {
                val chanFreq = chanFreqs[m.satId] ?: assignChannel(m.freqHz)
                val lambda = C_LIGHT / chanFreq
                val fDoppler = m.freqHz - chanFreq
                val measuredRate = -lambda * fDoppler

                val dx = m.satEcef[0] - rxEcef[0]
                val dy = m.satEcef[1] - rxEcef[1]
                val dz = m.satEcef[2] - rxEcef[2]
                val range = sqrt(dx * dx + dy * dy + dz * dz)
                if (range < 1.0) continue

                val ux = dx / range; val uy = dy / range; val uz = dz / range
                // Simplified: assume sat velocity ~7.5 km/s perpendicular to range
                // Use range-rate residual for position update
                val predictedRate = 0.0  // at convergence, Doppler ≈ geometry
                val residual = measuredRate - predictedRate
                val weight = 1.0 / (1.0 + abs(residual) * 0.01)

                // Jacobian: ∂(range_rate)/∂(lat, lon, alt) ≈ unit vector projection
                val (dLat, dLon, dAlt) = ecefDeltaToGeo(rxEcef, ux, uy, uz)
                sumLat += weight * residual * dLat
                sumLon += weight * residual * dLon
                sumAlt += weight * residual * dAlt
                weightSum += weight
                nUsed++
            }

            if (weightSum < 1e-6 || nUsed < MIN_MEASUREMENTS) return null

            val dLat = sumLat / weightSum * 1e-7
            val dLon = sumLon / weightSum * 1e-7
            val dAlt = if (heightAidingM >= 0) 0.0 else sumAlt / weightSum * 0.1

            val correction = sqrt(dLat * dLat + dLon * dLon) * 111_000.0  // rough meters
            lat += dLat; lon += dLon; alt += dAlt

            if (correction < CONVERGENCE_M) {
                val fix = IridiumPositionFix(
                    lat = lat, lon = lon, altM = alt,
                    hdop = estimateHdop(nUsed, satIds.size),
                    nMeasurements = nUsed,
                    nSatellites = satIds.size,
                    converged = true,
                )
                lastFix = fix
                return fix
            }
        }
        return null
    }

    fun reset() {
        measurements.clear()
        satPositions.clear()
        lastFix = null
    }

    // ---- internals ----

    private fun iraToEcef(ira: IraPosition): DoubleArray = doubleArrayOf(
        ira.xKm * 4000.0,
        ira.yKm * 4000.0,
        ira.zKm * 4000.0,
    )

    private fun assignChannel(freq: Double): Double {
        val offset = freq - IR_BASE_FREQ
        val chan = round(offset / IR_CHANNEL_WIDTH)
        return IR_BASE_FREQ + chan * IR_CHANNEL_WIDTH
    }

    private fun estimateChannelFreqs(): Map<Int, Double> {
        val votes = HashMap<Int, MutableList<Double>>()
        for (m in measurements) {
            votes.getOrPut(m.satId) { mutableListOf() }.add(assignChannel(m.freqHz))
        }
        return votes.mapValues { (_, freqs) ->
            freqs.groupingBy { it }.eachCount().maxByOrNull { it.value }?.key ?: freqs.first()
        }
    }

    private fun pruneOld(nowMs: Long) {
        while (measurements.isNotEmpty() && nowMs - measurements.first().timestampMs > MAX_MEAS_AGE_MS)
            measurements.removeFirst()
    }

    private fun estimateHdop(nMeas: Int, nSats: Int): Double {
        return when {
            nSats >= 4 && nMeas >= 20 -> 2.0
            nSats >= 3 && nMeas >= 12 -> 5.0
            nSats >= 2 && nMeas >= 8  -> 15.0
            else -> 99.0
        }
    }

    // WGS-84 helpers (simplified)

    private fun latLonAltToEcef(lat: Double, lon: Double, alt: Double): DoubleArray {
        val a = 6_378_137.0
        val e2 = 0.00669437999014
        val latR = lat * PI / 180.0
        val lonR = lon * PI / 180.0
        val sinLat = sin(latR); val cosLat = cos(latR)
        val N = a / sqrt(1.0 - e2 * sinLat * sinLat)
        return doubleArrayOf(
            (N + alt) * cosLat * cos(lonR),
            (N + alt) * cosLat * sin(lonR),
            (N * (1.0 - e2) + alt) * sinLat,
        )
    }

    private fun ecefToLatLon(ecef: DoubleArray): Pair<Double, Double> {
        val x = ecef[0]; val y = ecef[1]; val z = ecef[2]
        val lon = atan2(y, x) * 180.0 / PI
        val lat = atan2(z, sqrt(x * x + y * y)) * 180.0 / PI
        return lat to lon
    }

    private fun ecefDeltaToGeo(rx: DoubleArray, ux: Double, uy: Double, uz: Double): Triple<Double, Double, Double> {
        val (lat, lon) = ecefToLatLon(rx)
        val latR = lat * PI / 180.0; val lonR = lon * PI / 180.0
        val dLat = -ux * sin(latR) * cos(lonR) - uy * sin(latR) * sin(lonR) + uz * cos(latR)
        val dLon = -ux * sin(lonR) + uy * cos(lonR)
        val dAlt = ux * cos(latR) * cos(lonR) + uy * cos(latR) * sin(lonR) + uz * sin(latR)
        return Triple(dLat, dLon, dAlt)
    }
}
