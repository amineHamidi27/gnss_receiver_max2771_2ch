#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - Weak Signal & Multipath Mitigation Lab

"""
Weak Signal GNSS Acquisition Engine (Long Coherent + Non-Coherent Combining)
Designed for low SNR and challenging propagation environments (urban canyons, indoor).
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import numpy as np

from ca_code import generate_ca_code, CHIP_RATE, CODE_LENGTH

@dataclass
class AcquisitionResult:
    prn: int
    acquired: bool
    doppler_hz: float
    code_phase_samples: int
    code_phase_chips: float
    peak_metric: float       # Peak / mean noise floor ratio
    estimated_cn0_dbhz: float
    grid: Optional[np.ndarray] = None
    doppler_bins: Optional[np.ndarray] = None


class WeakSignalAcquisitionEngine:
    def __init__(self,
                 fs: float = 12.0e6,
                 if_freq: float = 0.0,
                 t_coh_ms: int = 10,
                 n_ncoh: int = 10,
                 doppler_range_hz: float = 5000.0,
                 doppler_step_hz: Optional[float] = None,
                 detection_threshold: float = 2.5):
        """
        Parameters:
        - fs: ADC sampling rate (Hz)
        - if_freq: Intermediate frequency (Hz, 0.0 for zero-IF I/Q)
        - t_coh_ms: Coherent integration time per block (ms). e.g. 10 ms (half-bit navigation window)
        - n_ncoh: Number of coherent blocks to non-coherently combine (M blocks)
        - doppler_range_hz: Search range (+/- Hz) around nominal IF
        - doppler_step_hz: Doppler frequency bin step. Defaults to 1 / (2 * T_coh)
        - detection_threshold: Peak-to-Average noise ratio threshold for signal detection
        """
        self.fs = fs
        self.if_freq = if_freq
        self.t_coh_ms = t_coh_ms
        self.n_ncoh = n_ncoh
        self.detection_threshold = detection_threshold

        # Total observation dwell time in seconds
        self.total_dwell_s = (t_coh_ms * n_ncoh) * 1e-3
        self.samples_per_ms = int(np.round(fs * 1e-3))
        self.samples_per_coh = int(np.round(fs * (t_coh_ms * 1e-3)))
        self.total_samples_needed = self.samples_per_coh * n_ncoh

        # Doppler binning
        if doppler_step_hz is None:
            # Optimal Doppler resolution: 1 / (2 * T_coh)
            self.doppler_step_hz = max(25.0, 1.0 / (2.0 * (t_coh_ms * 1e-3)))
        else:
            self.doppler_step_hz = doppler_step_hz

        self.doppler_bins = np.arange(-doppler_range_hz,
                                      doppler_range_hz + self.doppler_step_hz,
                                      self.doppler_step_hz)

        # Precompute reference codes
        self._precomputed_codes: Dict[int, np.ndarray] = {}

    def _get_expanded_code_replica(self, prn: int) -> np.ndarray:
        """Generates the code replica repeated over the coherent integration time."""
        if prn not in self._precomputed_codes:
            base_code = generate_ca_code(prn)
            # Repeat over t_coh_ms
            rep = np.tile(base_code, self.t_coh_ms)
            # Resample to fs
            t = np.arange(self.samples_per_coh) / self.fs
            chip_idx = np.floor(t * CHIP_RATE).astype(int) % (CODE_LENGTH * self.t_coh_ms)
            self._precomputed_codes[prn] = rep[chip_idx]
        return self._precomputed_codes[prn]

    def search_satellite(self, signal: np.ndarray, prn: int,
                         save_grid: bool = False) -> AcquisitionResult:
        """
        Searches for a specific GPS PRN in the input signal buffer.
        Input signal: 1D complex64/complex128 array of length >= total_samples_needed.
        """
        if len(signal) < self.total_samples_needed:
            raise ValueError(f"Signal buffer too short: {len(signal)} samples provided, "
                             f"{self.total_samples_needed} required.")

        code_replica = self._get_expanded_code_replica(prn)
        # Conjugate FFT of reference code for circular cross-correlation
        code_fft_conj = np.conj(np.fft.fft(code_replica))

        num_dop_bins = len(self.doppler_bins)
        num_code_bins = self.samples_per_coh
        caf_grid = np.zeros((num_dop_bins, num_code_bins), dtype=np.float32)

        t_coh = np.arange(self.samples_per_coh) / self.fs

        # Long coherent integration + non-coherent accumulation across M blocks
        for m in range(self.n_ncoh):
            s_block = signal[m * self.samples_per_coh:(m + 1) * self.samples_per_coh]

            for d_idx, fd in enumerate(self.doppler_bins):
                # Carrier down-conversion
                carrier = np.exp(-2j * np.pi * (self.if_freq + fd) * (t_coh + m * (self.t_coh_ms * 1e-3)))
                baseband = s_block * carrier

                # Fast circular correlation in frequency domain
                corr_fd = np.fft.ifft(np.fft.fft(baseband) * code_fft_conj)

                # Non-coherent power accumulation: |corr|^2
                caf_grid[d_idx, :] += np.abs(corr_fd).astype(np.float32) ** 2

        # Normalization
        caf_grid /= float(self.n_ncoh)

        # Find global peak
        peak_idx = np.unravel_index(np.argmax(caf_grid), caf_grid.shape)
        peak_val = caf_grid[peak_idx]
        best_doppler = self.doppler_bins[peak_idx[0]]
        best_sample_phase = peak_idx[1] % self.samples_per_ms  # Wrap to 1 ms PRN epoch
        best_chip_phase = (best_sample_phase / self.fs) * CHIP_RATE

        # Noise statistics: median/mean of the CAF surface excluding the peak zone
        # Mask out +/- 2 Doppler bins and +/- 5 chips around the peak
        mask = np.ones_like(caf_grid, dtype=bool)
        d_min = max(0, peak_idx[0] - 2)
        d_max = min(num_dop_bins, peak_idx[0] + 3)
        c_min = max(0, peak_idx[1] - int(5 * self.fs / CHIP_RATE))
        c_max = min(num_code_bins, peak_idx[1] + int(5 * self.fs / CHIP_RATE))
        mask[d_min:d_max, c_min:c_max] = False

        noise_floor = np.median(caf_grid[mask])
        metric = peak_val / (noise_floor + 1e-12)

        # Empirical C/N0 estimation for weak signals (derived from post-accumulation SNR)
        # C/N0 ≈ 10 * log10((metric - 1) / (T_coh)) + compensation factor
        if metric > 1.2:
            snr_post = max(0.1, metric - 1.0)
            cn0_dbhz = float(10.0 * np.log10(snr_post / (self.t_coh_ms * 1e-3)) + 12.0)
            cn0_dbhz = float(np.clip(cn0_dbhz, 25.0, 55.0))
        else:
            cn0_dbhz = 0.0

        is_acquired = bool(metric >= self.detection_threshold)

        return AcquisitionResult(
            prn=prn,
            acquired=is_acquired,
            doppler_hz=float(best_doppler),
            code_phase_samples=int(best_sample_phase),
            code_phase_chips=float(best_chip_phase),
            peak_metric=float(metric),
            estimated_cn0_dbhz=cn0_dbhz,
            grid=caf_grid if save_grid else None,
            doppler_bins=self.doppler_bins if save_grid else None
        )

    def scan_all_prns(self, signal: np.ndarray,
                      prn_list: Optional[List[int]] = None) -> List[AcquisitionResult]:
        """Scans a list of PRNs (default 1 to 32) and returns detected satellites."""
        if prn_list is None:
            prn_list = list(range(1, 33))

        results = []
        for prn in prn_list:
            res = self.search_satellite(signal, prn, save_grid=False)
            if res.acquired:
                print(f"  [+] PRN {prn:02d} ACQUIRED: Doppler = {res.doppler_hz:+6.1f} Hz, "
                      f"CodePhase = {res.code_phase_chips:6.2f} chips, Metric = {res.peak_metric:5.2f}, "
                      f"C/N0 ≈ {res.estimated_cn0_dbhz:4.1f} dB-Hz")
            results.append(res)

        return results
