#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - Weak Signal & Multipath Mitigation Lab

"""
GNSS Signal Tracking Engine with Integrated MEDLL Multipath Mitigation
Supports standard Early-Minus-Late DLL and multi-correlator MEDLL tracking.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import numpy as np

from ca_code import generate_ca_code, CHIP_RATE, CODE_LENGTH, F_L1, C_LIGHT
from medll import MedllProcessor, MedllEstimate

@dataclass
class TrackingEpochData:
    epoch_ms: int
    prn: int
    time_s: float
    doppler_hz: float
    code_phase_chips: float
    carrier_phase_rad: float
    i_prompt: float
    q_prompt: float
    i_early: float
    q_early: float
    i_late: float
    q_late: float
    cn0_dbhz: float
    dll_discriminator_chips: float
    pll_discriminator_rad: float
    medll_direct_delay_chips: float
    num_multipath_rays: int
    multipath_delays_m: List[float] = field(default_factory=list)
    multipath_amplitudes: List[float] = field(default_factory=list)
    correlator_profile_mag: Optional[np.ndarray] = None


class SatelliteTracker:
    def __init__(self,
                 prn: int,
                 init_doppler_hz: float,
                 init_code_phase_chips: float,
                 fs: float = 12.0e6,
                 if_freq: float = 0.0,
                 pll_bw_hz: float = 15.0,
                 dll_bw_hz: float = 1.0,
                 correlator_spacing_chips: float = 0.5,
                 enable_medll: bool = True,
                 medll_num_correlators: int = 17,
                 medll_span_chips: float = 1.2):
        """
        Tracking channel for a single GPS PRN.
        """
        self.prn = prn
        self.fs = fs
        self.if_freq = if_freq
        self.enable_medll = enable_medll

        # Nominal loop rates
        self.t_coh = 1e-3  # 1 ms epoch
        self.ca_code = generate_ca_code(prn)

        # Loop filter states
        self.carrier_doppler = init_doppler_hz
        self.carrier_phase = 0.0
        self.carrier_nco_int = 0.0

        self.code_freq = CHIP_RATE * (1.0 + init_doppler_hz / F_L1)
        self.code_phase = init_code_phase_chips
        self.code_nco_int = 0.0

        # Loop filter coefficients (2nd-order loop with damping zeta = 0.707)
        zeta = 0.707
        # PLL coefficients
        w_pll = pll_bw_hz * 8.0 * zeta / (4.0 * zeta**2 + 1.0)
        self.tau1_pll = 1.0 / (w_pll * w_pll)
        self.tau2_pll = 2.0 * zeta / w_pll

        # DLL coefficients
        w_dll = dll_bw_hz * 8.0 * zeta / (4.0 * zeta**2 + 1.0)
        self.tau1_dll = 1.0 / (w_dll * w_dll)
        self.tau2_dll = 2.0 * zeta / w_dll

        # Correlator offsets
        self.early_late_spacing = correlator_spacing_chips

        # Multi-correlator MEDLL processor
        if self.enable_medll:
            self.medll = MedllProcessor(num_correlators=medll_num_correlators,
                                        spacing_range_chips=medll_span_chips)
        else:
            self.medll = None

        # Tracking telemetry history
        self.history: List[TrackingEpochData] = []
        self.epoch_counter = 0

    def process_epoch(self, signal_samples: np.ndarray) -> Optional[TrackingEpochData]:
        """
        Processes exactly one code epoch (nominal length ~ fs * 1e-3 samples).
        signal_samples: Input complex raw IF samples for this epoch.
        """
        n_samples = len(signal_samples)
        if n_samples < int(self.fs * 0.5e-3):
            return None

        t = np.arange(n_samples) / self.fs
        time_epoch_s = self.epoch_counter * 1e-3

        # 1. Carrier wipe-off (local carrier replica)
        total_freq = self.if_freq + self.carrier_doppler
        carrier_replica = np.exp(-1j * (2.0 * np.pi * total_freq * t + self.carrier_phase))
        baseband = signal_samples * carrier_replica

        # 2. Early, Prompt, Late code replicas
        chips_prompt = (self.code_phase + t * self.code_freq) % CODE_LENGTH
        c_prompt = self.ca_code[np.floor(chips_prompt).astype(int)]

        chips_early = (self.code_phase + self.early_late_spacing + t * self.code_freq) % CODE_LENGTH
        c_early = self.ca_code[np.floor(chips_early).astype(int)]

        chips_late = (self.code_phase - self.early_late_spacing + t * self.code_freq) % CODE_LENGTH
        c_late = self.ca_code[np.floor(chips_late).astype(int)]

        # 3. Standard Correlator outputs
        val_p = np.sum(baseband * c_prompt) / float(n_samples)
        val_e = np.sum(baseband * c_early) / float(n_samples)
        val_l = np.sum(baseband * c_late) / float(n_samples)

        i_p, q_p = float(np.real(val_p)), float(np.imag(val_p))
        i_e, q_e = float(np.real(val_e)), float(np.imag(val_e))
        i_l, q_l = float(np.real(val_l)), float(np.imag(val_l))

        # 4. Multi-correlator bank for MEDLL
        medll_est = None
        medll_error_chips = 0.0
        n_mp_rays = 0
        mp_delays_m = []
        mp_amps = []
        corr_profile_mag = None

        if self.enable_medll and self.medll is not None:
            bank_values = np.empty(self.medll.num_correlators, dtype=np.complex128)
            for k, tap_chip in enumerate(self.medll.taps_chips):
                chips_tap = (self.code_phase + tap_chip + t * self.code_freq) % CODE_LENGTH
                c_tap = self.ca_code[np.floor(chips_tap).astype(int)]
                bank_values[k] = np.sum(baseband * c_tap) / float(n_samples)

            # Run MEDLL Maximum Likelihood decomposition
            medll_est = self.medll.estimate_components(bank_values)
            # The direct path delay offset relative to prompt is medll_est.direct_delay_chips
            medll_error_chips = medll_est.direct_delay_chips
            n_mp_rays = len(medll_est.multipath_rays)
            chip_in_meters = C_LIGHT / CHIP_RATE
            mp_delays_m = [(r.delay_chips - medll_est.direct_delay_chips) * chip_in_meters
                           for r in medll_est.multipath_rays]
            mp_amps = [r.amplitude for r in medll_est.multipath_rays]
            corr_profile_mag = np.abs(bank_values)

        # 5. Discriminators
        # PLL: Costas two-quadrant arctan discriminator (insensitive to BPSK bit transitions)
        pll_disc = float(np.arctan(q_p / (i_p + 1e-12)))  # radians

        # DLL: Standard normalized Early-Minus-Late power discriminator
        # D = (E - L) / (E + L)
        p_e = i_e**2 + q_e**2
        p_l = i_l**2 + q_l**2
        std_dll_disc = (np.sqrt(p_e) - np.sqrt(p_l)) / (np.sqrt(p_e) + np.sqrt(p_l) + 1e-12)

        # In MEDLL mode, the code error discriminator is directly the estimated LOS offset!
        dll_error = medll_error_chips if self.enable_medll else std_dll_disc

        # 6. Loop Filters (2nd order)
        # Update PLL
        self.carrier_nco_int += (self.t_coh / self.tau1_pll) * pll_disc
        pll_out = self.tau2_pll / self.tau1_pll * pll_disc + self.carrier_nco_int
        self.carrier_doppler += pll_out / (2.0 * np.pi)

        # Update DLL
        self.code_nco_int += (self.t_coh / self.tau1_dll) * dll_error
        dll_out = self.tau2_dll / self.tau1_dll * dll_error + self.code_nco_int
        self.code_freq = CHIP_RATE * (1.0 + self.carrier_doppler / F_L1) + dll_out * CHIP_RATE

        # 7. Update NCO phases for next epoch
        delta_phase_carr = 2.0 * np.pi * total_freq * (n_samples / self.fs)
        self.carrier_phase = (self.carrier_phase + delta_phase_carr) % (2.0 * np.pi)

        delta_phase_code = (self.code_freq * n_samples / self.fs)
        self.code_phase = (self.code_phase + delta_phase_code) % CODE_LENGTH

        # 8. C/N0 estimation (Narrowband vs Wideband Power Ratio)
        p_prompt = i_p**2 + q_p**2
        p_noise = (p_e + p_l) * 0.5 - p_prompt * 0.5
        snr_raw = max(0.01, p_prompt / (max(1e-12, p_noise)))
        cn0_val = 10.0 * np.log10(snr_raw / self.t_coh)
        cn0_val = float(np.clip(cn0_val, 20.0, 55.0))

        epoch_record = TrackingEpochData(
            epoch_ms=self.epoch_counter,
            prn=self.prn,
            time_s=time_epoch_s,
            doppler_hz=float(self.carrier_doppler),
            code_phase_chips=float(self.code_phase),
            carrier_phase_rad=float(self.carrier_phase),
            i_prompt=i_p, q_prompt=q_p,
            i_early=i_e, q_early=q_e,
            i_late=i_l, q_late=q_l,
            cn0_dbhz=cn0_val,
            dll_discriminator_chips=float(std_dll_disc),
            pll_discriminator_rad=pll_disc,
            medll_direct_delay_chips=float(medll_error_chips),
            num_multipath_rays=n_mp_rays,
            multipath_delays_m=mp_delays_m,
            multipath_amplitudes=mp_amps,
            correlator_profile_mag=corr_profile_mag
        )

        self.history.append(epoch_record)
        self.epoch_counter += 1
        return epoch_record
