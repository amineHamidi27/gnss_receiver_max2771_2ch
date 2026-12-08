#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Synthetic two-channel capture for radar_fixe.py: GPS L1 C/A, 2-bit I/Q INT8X2 files + .tag, as pocket_dump.

CH1 (reference): direct paths. CH2 (surveillance): direct paths (other gain and phase, same clock), the echo of
a fixed target at [--dist] m, azimuth [--az-tgt], extra path d (1 - cos el cos(az - az_t)) for each satellite,
[--cn0e] dB-Hz, and optionally a fixed multipath at the same extra path [--mp] m for every satellite.
The two channels have different front-end low-pass filters (31 taps, 2.1 / 1.8 MHz) when --filt is given.
Navigation bits every 20 ms, Doppler with a rate, IF -180 kHz (LO 1575.6 MHz), noise variance 1 per complex
sample before the 2-bit quantizer.
Usage: synth_radar.py OUTDIR [--dur 10] [--fs 12] [--sats 10:180:30:2100,13:90:60:-1500] [--dist 900]
                      [--az-tgt 0] [--cn0e 15] [--no-echo] [--mp 1650 --cn0mp 17] [--filt]
"""
import argparse
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../software/signal_processing/python"))
from radar_caf import ca_code       # noqa: E402

C = 299792458.0
F_L1 = 1575.42e6
CHIP = 1.023e6


def quant2(v, thr):
    """2-bit quantizer: -3, -1, +1, +3."""
    return (np.where(v >= 0, 1, -1) * np.where(np.abs(v) > thr, 3, 1)).astype(np.int8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--dur", type=int, default=10); ap.add_argument("--fs", type=float, default=12.0)
    ap.add_argument("--sats", default="10:180:30:2100,13:90:60:-1500", help="prn:az:el:doppler,...")
    ap.add_argument("--dist", type=float, default=900.0); ap.add_argument("--az-tgt", type=float, default=0.0)
    ap.add_argument("--fe", type=float, default=0.4); ap.add_argument("--cn0e", type=float, default=15.0)
    ap.add_argument("--cn0", type=float, default=45.0); ap.add_argument("--cn0d2", type=float, default=42.0)
    ap.add_argument("--mp", type=float, default=0.0, help="fixed multipath extra path (m), same for all satellites")
    ap.add_argument("--cn0mp", type=float, default=17.0)
    ap.add_argument("--filt", action="store_true", help="different front-end filters on the two channels")
    ap.add_argument("--no-echo", action="store_true"); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fs = a.fs * 1e6; fif = -180e3
    rnd = np.random.default_rng(a.seed)
    sats = []
    for k, it in enumerate(a.sats.split(",")):
        prn, az, el, dop = it.split(":")
        az, el = float(az), float(el)
        dr = a.dist * (1 - np.cos(np.radians(el)) * np.cos(np.radians(az - a.az_tgt)))
        sats.append(dict(prn=int(prn), code=ca_code(int(prn)), dop=float(dop), dr=dr,
                         bits=rnd.choice([-1.0, 1.0], size=a.dur * 50 + 2), c0=123.4 + 300 * k, ph=rnd.uniform(0, 6.28)))
        print(f"  PRN {prn}: az {az:g} el {el:g} Doppler {dop} Hz, echo at {dr:.0f} m")
    A1 = np.sqrt(10 ** (a.cn0 / 10) / fs); A2 = np.sqrt(10 ** (a.cn0d2 / 10) / fs)
    Ae = 0.0 if a.no_echo else np.sqrt(10 ** (a.cn0e / 10) / fs)
    Amp = np.sqrt(10 ** (a.cn0mp / 10) / fs) if a.mp > 0 else 0.0
    if a.filt:
        from scipy.signal import firwin, lfilter
        h1 = firwin(31, 2.1e6, fs=fs); h2 = firwin(31, 1.8e6, fs=fs) * np.exp(1j * 0.02 * np.arange(31))
    f1 = open(os.path.join(a.out, "ch1.bin"), "wb"); f2 = open(os.path.join(a.out, "ch2.bin"), "wb")
    thr = 1.0 * np.sqrt(0.5)
    n = int(fs)
    zi1 = zi2 = None
    for s in range(a.dur):
        t = s + np.arange(n) / fs
        x1 = np.zeros(n, complex); x2 = np.zeros(n, complex)
        for sv in sats:
            def sig(delay, amp, extra):
                tt = t - delay
                dph = sv["dop"] * tt + 0.25 * tt ** 2                       # Doppler + 0.5 Hz/s
                chips = (CHIP * (tt + dph / F_L1) + sv["c0"]) % 1023
                d = sv["bits"][np.floor(tt / 0.02).astype(int) + 1]
                return amp * d * sv["code"][chips.astype(int)] * np.exp(1j * (2 * np.pi * (fif * t + dph) + sv["ph"] + extra))
            x1 += sig(0.0, A1, 0.3)
            x2 += sig(0.0, A2, 1.4)
            if Ae > 0:
                x2 += sig(sv["dr"] / C, Ae, 2.0 + 2 * np.pi * a.fe * t)
            if Amp > 0:
                x2 += sig(a.mp / C, Amp, 0.7)
        if a.filt:
            if zi1 is None:
                zi1 = np.zeros(30, complex); zi2 = np.zeros(30, complex)
            x1, zi1 = lfilter(h1, 1.0, x1, zi=zi1); x2, zi2 = lfilter(h2, 1.0, x2, zi=zi2)
        for x, f in ((x1, f1), (x2, f2)):
            x = x + (rnd.standard_normal(n) + 1j * rnd.standard_normal(n)) * np.sqrt(0.5)
            q = np.empty(2 * n, np.int8)
            q[0::2] = quant2(x.real, thr); q[1::2] = quant2(-x.imag, thr)     # read back as I - jQ
            q.tofile(f)
    f1.close(); f2.close()
    for name in ("ch1.bin", "ch2.bin"):
        with open(os.path.join(a.out, name + ".tag"), "w") as g:
            g.write(f"PROG = synth_radar\nTIME = 2026/12/07 15:00:00.000\nFMT  = INT8X2\nF_S  = {a.fs:g}\n"
                    f"F_LO = 1575.6\nIQ   = 2\nBITS = 2\n")
    print(f"written {a.out}: {a.dur} s at {a.fs:g} MS/s, echo {'none' if Ae == 0 else f'{a.cn0e:g} dB-Hz'}"
          f"{f', fixed multipath at {a.mp:g} m' if Amp else ''}{', filters differ' if a.filt else ''}")


if __name__ == "__main__":
    main()
