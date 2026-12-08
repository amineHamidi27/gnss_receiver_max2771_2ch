#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Synthetic Iridium ring-alert bursts seen from a test position, to check the step C chain offline.

Satellites and Doppler from the real TLE (SGP4); each satellite in view (elevation > 8.2 deg) sends a
ring-alert burst about every 0.36 s: 2.56 ms of unmodulated carrier (preamble) + 6 ms of QPSK at
25 ksym/s. Receiver frequency offset B_TRUE (TCXO). C/N0 per satellite drawn in [CN0_MIN, CN0_MAX].

  --mode stream : OUT/ra_P.npy (true direction) + ra_M.npy (mirrored) + ra_meta.json at 125 kS/s
  --mode raw8   : OUT/if_raw8.bin (+ .tag) at 24 MS/s, pocket_dump RAW8 layout, 2-bit I/Q, spectrum
                  inverted as documented in raw8.py (f_sample = F_LO - F_RF); CH2 = noise
Usage: sim_iridium.py OUT_DIR TLE [--mode stream|raw8] [--dur s] [--cn0 lo,hi] [--start "YYYY/MM/DD HH:MM:SS"]
"""
import argparse
import calendar
import os
import sys
import time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iri_common import F_RA, F_LO, FS, FS_IN, llh2ecef, sat_states, predict, save_meta

TRUTH = (45.0, 5.0, 300.0)      # test position (not the user's)
B_TRUE = -154.0                 # Hz (receiver offset, ~95 ppb like the 2026-10-19 data)
PRE, DATA, SYM = 2.56e-3, 6.0e-3, 25e3


def bursts(t0, dur, tle, rng, cn0):
    """List of (t_start, freq_offset_from_RA, amplitude^2 x fs-free C/N0 linear) for all bursts."""
    tt = np.arange(t0, t0 + dur, 0.36)
    names, P, V = sat_states(tle, tt, TRUTH[0], TRUTH[1], el_min=0.0)
    X = llh2ecef(*TRUTH)[None]
    fd, vis = predict(X, P, V)
    fd, vis = fd[0], vis[0]
    c = 10 ** (rng.uniform(*cn0, size=len(names)) / 10)
    out = []
    for s in range(len(names)):
        for k in np.where(vis[:, s])[0][:-1]:
            dt = rng.uniform(0.0, 0.36)                   # burst time inside the 0.36 s step
            f = fd[k, s] + (fd[k + 1, s] - fd[k, s]) * dt / 0.36   # Doppler at the burst time
            out.append((tt[k] + dt, f + B_TRUE, c[s]))
    return sorted(out), names


def burst_wave(n_pre, n_dat, sps, rng):
    sym = np.exp(1j * (np.pi / 4 + np.pi / 2 * rng.integers(0, 4, int(np.ceil(n_dat / sps)))))
    return np.concatenate([np.ones(n_pre), np.repeat(sym, sps)[:n_dat]]).astype(np.complex64)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("tle")
    ap.add_argument("--mode", default="stream"); ap.add_argument("--dur", type=float, default=600.0)
    ap.add_argument("--cn0", default="40,52"); ap.add_argument("--start", default="2026/12/05 12:00:00")
    ap.add_argument("--seed", type=int, default=3)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    os.makedirs(a.out, exist_ok=True)
    t0 = calendar.timegm(time.strptime(a.start, "%Y/%m/%d %H:%M:%S"))
    cn0 = [float(v) for v in a.cn0.split(",")]
    bl, names = bursts(t0, a.dur, a.tle, rng, cn0)
    print(f"{len(bl)} bursts from {len(names)} satellites in view: {', '.join(names)}")
    if a.mode == "stream":
        n = int(a.dur * FS)
        x = (np.sqrt(0.5) * (rng.standard_normal(n) + 1j * rng.standard_normal(n))).astype(np.complex64)
        npre, ndat, sps = int(PRE * FS), int(DATA * FS), int(FS / SYM)
        for ts, f, c in bl:
            i0 = int((ts - t0) * FS)
            w = burst_wave(npre, ndat, sps, rng)
            if i0 < 0 or i0 + len(w) > n:
                continue
            k = np.arange(i0, i0 + len(w))
            x[k] += np.sqrt(c / FS) * w * np.exp(1j * (2 * np.pi * f * k / FS + rng.uniform(0, 2 * np.pi)))
        np.save(os.path.join(a.out, "ra_P.npy"), x)
        np.save(os.path.join(a.out, "ra_M.npy"), np.conj(x))          # wrong direction: mirrored Doppler
        save_meta(os.path.join(a.out, "ra_meta.json"), t_start_unix=float(t0), fs=FS, f_center_rf_P=F_RA,
                  f_center_rf_M=F_RA, f_ra=F_RA, n=n, truth=TRUTH, b_true=B_TRUE)
    else:
        path = os.path.join(a.out, "if_raw8.bin")
        npre, ndat, sps = int(PRE * FS_IN), int(DATA * FS_IN), int(FS_IN / SYM)
        thr = np.sqrt(0.5)                                         # 2-bit threshold at 1 sigma per axis
        codeI = {1: 0, 3: 1, -1: 2, -3: 3}; codeQ = {-1: 0, -3: 1, 1: 2, 3: 3}
        lutI = np.array([codeI[v] for v in (-3, -1, 1, 3)], np.uint8)
        lutQ = np.array([codeQ[v] for v in (-3, -1, 1, 3)], np.uint8)
        q = lambda v: np.where(v < 0, np.where(v < -thr, 0, 1), np.where(v < thr, 2, 3))   # index in (-3,-1,1,3)
        with open(path, "wb") as fo:
            for sec in range(int(a.dur)):
                n = int(FS_IN)
                x = (np.sqrt(0.5) * (rng.standard_normal(n) + 1j * rng.standard_normal(n))).astype(np.complex64)
                for ts, f, c in bl:
                    i0 = int((ts - t0 - sec) * FS_IN)
                    if i0 < 0 or i0 >= n:
                        continue
                    w = burst_wave(npre, ndat, sps, rng)[: n - i0]
                    k = np.arange(i0, i0 + len(w))
                    fr = (F_RA - F_LO) + f                            # RF-sense offset from the LO
                    x[k] += np.sqrt(c / FS_IN) * w * np.exp(1j * (2 * np.pi * fr * (k / FS_IN + sec)
                                                                   + rng.uniform(0, 2 * np.pi)))
                x = np.conj(x)                                        # inverted spectrum (raw8.py)
                b = lutI[q(x.real)] | (lutQ[q(x.imag)] << 2) | (rng.integers(0, 256, n, dtype=np.uint8) & 0xF0)
                fo.write(b.astype(np.uint8).tobytes())
                print(f"  {sec + 1}/{int(a.dur)} s", flush=True)
        with open(path + ".tag", "w") as ft:
            tg = time.strftime("%Y/%m/%d %H:%M:%S", time.gmtime(t0 + 18))   # .tag in GPST like pocket_dump
            ft.write(f"PROG = sim_iridium\nTIME = {tg}.000\nFMT  = RAW8\nF_S  = 24\nF_LO = 1621.25\nIQ   = 2\nBITS = 2\n")
        save_meta(os.path.join(a.out, "truth.json"), truth=TRUTH, b_true=B_TRUE, t0=float(t0),
                  bursts=[(ts, f) for ts, f, _ in bl])
    print(f"written to {a.out}")


if __name__ == "__main__":
    main()
