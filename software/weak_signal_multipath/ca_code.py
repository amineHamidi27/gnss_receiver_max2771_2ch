#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - Weak Signal & Multipath Mitigation Lab

"""
GPS L1 C/A PRN Gold Code Generator & Band-Limited Correlation Reference
"""

import numpy as np

# GPS L1 constants
F_L1 = 1575.42e6          # Hz
C_LIGHT = 299792458.0     # m/s
LAMBDA_L1 = C_LIGHT / F_L1
CHIP_RATE = 1.023e6       # chips/s
CODE_LENGTH = 1023        # chips per epoch (1 ms)

# Feedback taps for G2 polynomial
G2_TAPS = {
    1: (2, 6),   2: (3, 7),   3: (4, 8),   4: (5, 9),   5: (1, 9),
    6: (2, 10),  7: (1, 8),   8: (2, 9),   9: (3, 10), 10: (2, 3),
   11: (3, 4),  12: (5, 6),  13: (6, 7),  14: (7, 8),  15: (8, 9),
   16: (9, 10), 17: (1, 4),  18: (2, 5),  19: (3, 6),  20: (4, 7),
   21: (5, 8),  22: (6, 9),  23: (1, 3),  24: (4, 6),  25: (5, 7),
   26: (6, 8),  27: (7, 9),  28: (8, 10), 29: (1, 6),  30: (2, 7),
   31: (3, 8),  32: (4, 9)
}

def generate_ca_code(prn: int) -> np.ndarray:
    """
    Generates the 1023-chip GPS L1 C/A code for the specified PRN (1 to 32).
    Output: values in {+1.0, -1.0} (antipodal BPSK format, where 0 -> +1, 1 -> -1).
    """
    if prn not in G2_TAPS:
        raise ValueError(f"Invalid PRN: {prn}. Must be between 1 and 32.")

    g1 = [1] * 10
    g2 = [1] * 10
    code = np.empty(CODE_LENGTH, dtype=np.float32)
    tap_a, tap_b = G2_TAPS[prn]

    for i in range(CODE_LENGTH):
        # Output is XOR of G1[10] and selected G2 taps
        out_bit = g1[9] ^ g2[tap_a - 1] ^ g2[tap_b - 1]
        code[i] = 1.0 - 2.0 * float(out_bit)

        # Shift G1 with feedback taps (3, 10)
        fb1 = g1[2] ^ g1[9]
        g1 = [fb1] + g1[:9]

        # Shift G2 with feedback taps (2, 3, 6, 8, 9, 10)
        fb2 = g2[1] ^ g2[2] ^ g2[5] ^ g2[7] ^ g2[8] ^ g2[9]
        g2 = [fb2] + g2[:9]

    return code

def resample_code(code: np.ndarray, fs: float, code_freq: float = CHIP_RATE,
                  phase_offset: float = 0.0, num_samples: int = None) -> np.ndarray:
    """
    Resamples the 1023-chip code to the receiver ADC sampling frequency fs.
    """
    if num_samples is None:
        num_samples = int(np.round(fs * (CODE_LENGTH / code_freq)))

    t = np.arange(num_samples) / fs
    chip_indices = np.floor((t * code_freq + phase_offset) % CODE_LENGTH).astype(int)
    return code[chip_indices]

def ideal_correlation_triangle(tau_chips: np.ndarray) -> np.ndarray:
    """
    Returns the ideal continuous autocorrelation function Lambda(tau) of a PRN code:
    Lambda(tau) = 1 - |tau| for |tau| <= 1.0 chip, 0 otherwise.
    """
    return np.maximum(0.0, 1.0 - np.abs(tau_chips))
