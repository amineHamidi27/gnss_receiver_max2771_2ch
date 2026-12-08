#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - Weak Signal & Multipath Mitigation Lab

"""
GNSS Pseudorange Calculation & PVT (Position, Velocity, Time) Solver
Handles both raw measurement generation and Least-Squares single-point positioning.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import numpy as np

from ca_code import C_LIGHT, CHIP_RATE, F_L1

# WGS-84 Ellipsoid Constants
WGS84_A = 6378137.0           # Semi-major axis (meters)
WGS84_F = 1.0 / 298.257223563 # Flattening
WGS84_B = WGS84_A * (1.0 - WGS84_F)
WGS84_E2 = WGS84_F * (2.0 - WGS84_F) # First eccentricity squared

@dataclass
class PseudorangeMeasurement:
    epoch_ms: int
    time_s: float
    prn: int
    pseudorange_m: float
    carrier_phase_cycles: float
    doppler_hz: float
    cn0_dbhz: float
    medll_multipath_bias_m: float  # Estimated multipath bias eliminated by MEDLL


@dataclass
class PvtSolution:
    valid: bool
    time_s: float
    x_ecef: float
    y_ecef: float
    z_ecef: float
    lat_deg: float
    lon_deg: float
    height_m: float
    clock_bias_m: float
    num_sats_used: int
    residuals_rms_m: float


def ecef_to_geodetic(x: float, y: float, z: float) -> Tuple[float, float, float]:
    """Converts ECEF Cartesian coordinates (X, Y, Z in meters) to Geodetic (Lat deg, Lon deg, Height m)."""
    p = np.sqrt(x**2 + y**2)
    if p < 1e-6:
        lat = np.pi / 2.0 if z > 0 else -np.pi / 2.0
        lon = 0.0
        h = np.abs(z) - WGS84_B
        return np.degrees(lat), np.degrees(lon), h

    lon = np.arctan2(y, x)
    lat = np.arctan2(z, p * (1.0 - WGS84_E2))
    for _ in range(5):
        n = WGS84_A / np.sqrt(1.0 - WGS84_E2 * np.sin(lat)**2)
        h = p / np.cos(lat) - n
        lat = np.arctan2(z, p * (1.0 - WGS84_E2 * (n / (n + h))))

    n = WGS84_A / np.sqrt(1.0 - WGS84_E2 * np.sin(lat)**2)
    h = p / np.cos(lat) - n
    return float(np.degrees(lat)), float(np.degrees(lon)), float(h)


class PvtSolver:
    """
    Computes pseudoranges from tracked code phases and solves for the PVT state.
    """
    def __init__(self, ref_pseudorange_m: float = 22000000.0):
        """
        ref_pseudorange_m: Nominal satellite-to-receiver range (~20,000 to 25,000 km).
        """
        self.ref_range = ref_pseudorange_m
        self.chip_in_meters = C_LIGHT / CHIP_RATE

    def extract_measurements(self,
                             tracking_records: Dict[int, List]) -> List[PseudorangeMeasurement]:
        """
        Extracts synchronized pseudoranges across all tracked satellite channels.
        tracking_records: dict {prn: [TrackingEpochData, ...]}
        """
        measurements = []
        if not tracking_records:
            return measurements

        # Common epochs
        min_len = min(len(records) for records in tracking_records.values())

        for k in range(min_len):
            epoch_data = [records[k] for records in tracking_records.values()]
            ref_epoch = epoch_data[0]

            for d in epoch_data:
                # Fractional code phase in chips [0, 1023]
                fractional_chips = d.code_phase_chips
                # Pseudorange variation relative to nominal
                # PR = Ref + (T_code_rx - T_code_tx) * c
                pr_m = self.ref_range - (fractional_chips * self.chip_in_meters)
                carr_cycles = d.carrier_phase_rad / (2.0 * np.pi)
                mp_bias_m = d.medll_direct_delay_chips * self.chip_in_meters

                meas = PseudorangeMeasurement(
                    epoch_ms=d.epoch_ms,
                    time_s=d.time_s,
                    prn=d.prn,
                    pseudorange_m=float(pr_m),
                    carrier_phase_cycles=float(carr_cycles),
                    doppler_hz=d.doppler_hz,
                    cn0_dbhz=d.cn0_dbhz,
                    medll_multipath_bias_m=float(mp_bias_m)
                )
                measurements.append(meas)

        return measurements

    def solve_least_squares(self,
                            sat_positions: np.ndarray,
                            pseudoranges: np.ndarray,
                            weights: Optional[np.ndarray] = None,
                            max_iter: int = 10) -> PvtSolution:
        """
        Iterative Weighted Least Squares (WLS) single-point positioning.
        sat_positions: Array of shape (N, 3) in ECEF [X, Y, Z] (meters).
        pseudoranges: Array of shape (N,) measured pseudoranges (meters).
        weights: Optional weighting vector (e.g., from C/N0).
        """
        num_sats = len(pseudoranges)
        if num_sats < 4:
            return PvtSolution(valid=False, time_s=0.0, x_ecef=0.0, y_ecef=0.0, z_ecef=0.0,
                               lat_deg=0.0, lon_deg=0.0, height_m=0.0, clock_bias_m=0.0,
                               num_sats_used=num_sats, residuals_rms_m=0.0)

        # Initial guess at Earth center
        x_est = np.array([0.0, 0.0, 0.0, 0.0])  # [X, Y, Z, c*dt]

        if weights is None:
            w_mat = np.eye(num_sats)
        else:
            w_mat = np.diag(weights)

        for _ in range(max_iter):
            # Compute geometric ranges and design matrix H
            dx = sat_positions[:, 0] - x_est[0]
            dy = sat_positions[:, 1] - x_est[1]
            dz = sat_positions[:, 2] - x_est[2]
            geom_ranges = np.sqrt(dx**2 + dy**2 + dz**2)

            # Predicted pseudorange
            pred_pr = geom_ranges + x_est[3]
            residuals = pseudoranges - pred_pr

            # Design matrix H
            H = np.zeros((num_sats, 4))
            H[:, 0] = -dx / geom_ranges
            H[:, 1] = -dy / geom_ranges
            H[:, 2] = -dz / geom_ranges
            H[:, 3] = 1.0

            # Normal equations: (H^T W H) delta = H^T W residuals
            try:
                HT_W = H.T @ w_mat
                delta = np.linalg.solve(HT_W @ H, HT_W @ residuals)
                x_est += delta
                if np.linalg.norm(delta[:3]) < 1e-3:
                    break
            except np.linalg.LinAlgError:
                break

        # Compute residuals RMS
        dx = sat_positions[:, 0] - x_est[0]
        dy = sat_positions[:, 1] - x_est[1]
        dz = sat_positions[:, 2] - x_est[2]
        final_residuals = pseudoranges - (np.sqrt(dx**2 + dy**2 + dz**2) + x_est[3])
        rms = float(np.sqrt(np.mean(final_residuals**2)))

        lat, lon, h = ecef_to_geodetic(x_est[0], x_est[1], x_est[2])

        return PvtSolution(
            valid=True,
            time_s=0.0,
            x_ecef=float(x_est[0]),
            y_ecef=float(x_est[1]),
            z_ecef=float(x_est[2]),
            lat_deg=lat,
            lon_deg=lon,
            height_m=h,
            clock_bias_m=float(x_est[3]),
            num_sats_used=num_sats,
            residuals_rms_m=rms
        )
