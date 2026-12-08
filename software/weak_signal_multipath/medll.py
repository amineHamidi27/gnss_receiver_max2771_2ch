#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - Weak Signal & Multipath Mitigation Lab

"""
MEDLL (Multipath Estimating Delay Lock Loop) Engine
Implements a multi-correlator bank and Maximum Likelihood decomposition
to isolate the direct Line-Of-Sight (LOS) signal from reflected multipath rays.
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple
import numpy as np

from ca_code import ideal_correlation_triangle

@dataclass
class MultipathRay:
    amplitude: float       # Linear amplitude relative to noise
    delay_chips: float     # Delay in chips relative to nominal prompt
    phase_rad: float       # Carrier phase of the ray (radians)
    is_direct: bool = False


@dataclass
class MedllEstimate:
    direct_delay_chips: float
    direct_amplitude: float
    direct_phase_rad: float
    multipath_rays: List[MultipathRay]
    measured_corr: np.ndarray        # Complex correlation vector from the bank
    reconstructed_corr: np.ndarray   # Synthesized model: LOS + multipath
    correlator_spacings_chips: np.ndarray
    residual_norm: float


class MedllProcessor:
    """
    Multi-Correlator MEDLL Processor.
    Evaluates correlation across a dense grid of delays and solves for the
    line-of-sight and multipath components via Sequential Maximum Likelihood.
    """
    def __init__(self,
                 num_correlators: int = 17,
                 spacing_range_chips: float = 1.2,
                 max_multipath_rays: int = 2,
                 min_multipath_amplitude_ratio: float = 0.12):
        """
        Parameters:
        - num_correlators: Total number of correlator taps in the bank (odd number recommended)
        - spacing_range_chips: Max delay span (+/- chips) around prompt. e.g. 1.2 chips
        - max_multipath_rays: Maximum number of reflected rays to estimate (typically 1 or 2)
        - min_multipath_amplitude_ratio: Minimum ratio (ray_amp / direct_amp) to declare a multipath ray
        """
        self.num_correlators = num_correlators
        self.max_multipath_rays = max_multipath_rays
        self.min_multipath_ratio = min_multipath_amplitude_ratio

        # Correlator tap locations in chips relative to current tracking prompt (tau = 0)
        self.taps_chips = np.linspace(-spacing_range_chips, spacing_range_chips, num_correlators)

    def generate_correlator_bank_replicas(self,
                                          prompt_code: np.ndarray,
                                          fs: float,
                                          chip_rate: float) -> List[np.ndarray]:
        """
        Generates shifted code replicas for each correlator tap in the bank.
        prompt_code: 1D array of length N_samples for 1 epoch.
        """
        bank_replicas = []
        samples_per_chip = fs / chip_rate

        for tap in self.taps_chips:
            shift_samples = int(np.round(tap * samples_per_chip))
            # Shift code array cyclically or zero-padded
            if shift_samples == 0:
                rep = prompt_code
            else:
                rep = np.roll(prompt_code, shift_samples)
            bank_replicas.append(rep)

        return bank_replicas

    def estimate_components(self, measured_corr: np.ndarray) -> MedllEstimate:
        """
        Performs Sequential Maximum Likelihood estimation to decompose the
        measured correlation profile into direct LOS + multipath components.
        measured_corr: Complex array of length num_correlators from the multi-correlator bank.
        """
        # Dense evaluation grid for fine delay peak estimation
        grid_delays = np.linspace(self.taps_chips[0], self.taps_chips[-1], 301)
        
        # Step 1: Initial estimate of the direct path (dominant peak)
        # Interpolate correlation magnitude onto fine grid
        mag = np.abs(measured_corr)
        # Fit parabolic or spline peak around maximum tap
        k_max = np.argmax(mag)
        
        # Grid search over fine delays to maximize projection with ideal correlation triangle
        best_tau0 = self.taps_chips[k_max]
        best_cost = -1.0
        
        for d in grid_delays:
            ref_vec = ideal_correlation_triangle(self.taps_chips - d)
            proj = np.abs(np.dot(measured_corr, ref_vec)) / (np.linalg.norm(ref_vec) + 1e-12)
            if proj > best_cost:
                best_cost = proj
                best_tau0 = d

        ref_0 = ideal_correlation_triangle(self.taps_chips - best_tau0)
        alpha_cpx_0 = np.dot(measured_corr, ref_0) / (np.dot(ref_0, ref_0) + 1e-12)
        a0 = float(np.abs(alpha_cpx_0))
        phi0 = float(np.angle(alpha_cpx_0))

        # Reconstructed direct ray contribution
        m_los = alpha_cpx_0 * ref_0
        residual = measured_corr - m_los

        rays = []
        direct_ray = MultipathRay(amplitude=a0, delay_chips=float(best_tau0),
                                  phase_rad=phi0, is_direct=True)
        rays.append(direct_ray)

        # Step 2: Search for secondary multipath reflections in the residual
        # Multipath rays are physically delayed relative to direct path (tau_m > tau_0)
        for _ in range(self.max_multipath_rays):
            res_mag = np.abs(residual)
            if np.max(res_mag) < self.min_multipath_ratio * a0:
                break  # Residual is within the noise floor

            # Search in the delayed region (tau > best_tau0 + 0.05 chips)
            valid_mask = grid_delays >= (best_tau0 + 0.05)
            if not np.any(valid_mask):
                break

            sub_delays = grid_delays[valid_mask]
            best_taum = sub_delays[0]
            best_m_proj = -1.0

            for dm in sub_delays:
                ref_m = ideal_correlation_triangle(self.taps_chips - dm)
                proj = np.abs(np.dot(residual, ref_m)) / (np.linalg.norm(ref_m) + 1e-12)
                if proj > best_m_proj:
                    best_m_proj = proj
                    best_taum = dm

            ref_m = ideal_correlation_triangle(self.taps_chips - best_taum)
            alpha_cpx_m = np.dot(residual, ref_m) / (np.dot(ref_m, ref_m) + 1e-12)
            am = float(np.abs(alpha_cpx_m))
            phim = float(np.angle(alpha_cpx_m))

            if am < self.min_multipath_ratio * a0:
                break

            m_ray = MultipathRay(amplitude=am, delay_chips=float(best_taum),
                                 phase_rad=phim, is_direct=False)
            rays.append(m_ray)
            residual = residual - (alpha_cpx_m * ref_m)

        # Step 3: Refinement of the Direct LOS path
        # Subtract all estimated multipath reflections from the original measurement,
        # and re-estimate the direct path cleanly.
        if len(rays) > 1:
            clean_direct_meas = measured_corr.copy()
            for r in rays[1:]:
                ref_k = ideal_correlation_triangle(self.taps_chips - r.delay_chips)
                clean_direct_meas -= (r.amplitude * np.exp(1j * r.phase_rad)) * ref_k

            # Re-estimate tau0 on cleaned measurement
            best_cost_clean = -1.0
            for d in grid_delays[np.abs(grid_delays - best_tau0) <= 0.3]:
                ref_vec = ideal_correlation_triangle(self.taps_chips - d)
                proj = np.abs(np.dot(clean_direct_meas, ref_vec)) / (np.linalg.norm(ref_vec) + 1e-12)
                if proj > best_cost_clean:
                    best_cost_clean = proj
                    best_tau0 = d

            ref_0 = ideal_correlation_triangle(self.taps_chips - best_tau0)
            alpha_cpx_0 = np.dot(clean_direct_meas, ref_0) / (np.dot(ref_0, ref_0) + 1e-12)
            a0 = float(np.abs(alpha_cpx_0))
            phi0 = float(np.angle(alpha_cpx_0))
            rays[0] = MultipathRay(amplitude=a0, delay_chips=float(best_tau0),
                                   phase_rad=phi0, is_direct=True)

        # Full reconstructed model: sum of direct + all multipath
        reconstructed = np.zeros_like(measured_corr, dtype=np.complex128)
        for r in rays:
            ref_k = ideal_correlation_triangle(self.taps_chips - r.delay_chips)
            reconstructed += (r.amplitude * np.exp(1j * r.phase_rad)) * ref_k

        res_norm = float(np.linalg.norm(measured_corr - reconstructed) / (np.linalg.norm(measured_corr) + 1e-12))

        return MedllEstimate(
            direct_delay_chips=float(best_tau0),
            direct_amplitude=a0,
            direct_phase_rad=phi0,
            multipath_rays=rays[1:],
            measured_corr=measured_corr,
            reconstructed_corr=reconstructed,
            correlator_spacings_chips=self.taps_chips,
            residual_norm=res_norm
        )
