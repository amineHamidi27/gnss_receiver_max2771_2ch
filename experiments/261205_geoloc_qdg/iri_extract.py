#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Step C.1: RAW8 capture (pocket_dump -r, 24 MS/s) -> CH1 decimated to 125 kS/s around the Iridium
ring-alert channel (1626.270833 MHz).

The direction of the spectrum: the 2026-12-06 capture showed RF = F_LO + f (sens P, IRIDIUM 171 at 5 Hz from
the TLE Doppler; raw8.py corrected). Both are still written, the solvers keep the one that gives a coherent fix.
  sens P: RF = F_LO + f   -> RA at +5.0208 MHz in the samples
  sens M: RF = F_LO - f   -> RA at -5.0208 MHz, and the RF-sense signal is the conjugate
Decimation = crop of the FFT of 1.1 s blocks (keep the middle 1 s): brick-wall filter of +-62.5 kHz.

Usage: iri_extract.py RAW8_FILE OUT_DIR [--t0 s] [--dur s] [--ch 1|2]
  --ch 2: CH2 (conf elise_IRIDIUM2_24MHz, both channels on Iridium; CH2 spectrum sense not verified)
Writes OUT_DIR/ra_P.npy, ra_M.npy (complex64) and ra_meta.json (start time UTC, fs, centre RF).
"""
import argparse
import os
import sys
import numpy as np
import scipy.fft as sfft

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iri_common import F_RA, F_LO, FS_IN, FS, save_meta, ROOT

sys.path.insert(0, os.path.join(ROOT, "experiments", "261205_rtk_sauts_phase"))
import raw8  # noqa: E402  (LUT of the pocket_dump RAW8 format)

LEAP = 18.0      # GPST - UTC (s)
BLOCK = 1.0      # s kept per block
MARGIN = 0.05    # s on each side (circular edge effects of the FFT crop)


def tag_time(path):
    """Start time (unix, UTC): from the CH2 GPS (t_debut_gps_utc.txt, written by ref_gps.py) if present,
    else the .tag of pocket_dump (PC clock, in GPST: pocket_dump.c:357 utc2gpst(timeget()) -> -18 s),
    else t_debut_utc.txt."""
    import calendar, time
    dd = os.path.dirname(path)
    for p in (os.path.join(dd, "t_debut_gps_utc.txt"), path + ".tag", os.path.join(dd, "t_debut_utc.txt")):
        if os.path.exists(p):
            for line in open(p):
                s = line.split("=", 1)[1].strip() if line.startswith("TIME") else line.strip()
                if not s:
                    continue
                try:
                    whole, frac = (s.split(".") + ["0"])[:2]
                    st = time.strptime(whole.replace("-", "/"), "%Y/%m/%d %H:%M:%S")
                    return calendar.timegm(st) + float("0." + frac) - (LEAP if p.endswith(".tag") else 0.0)
                except ValueError:
                    continue
    raise SystemExit(f"no start time: {path}.tag or t_debut_utc.txt")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw"); ap.add_argument("out")
    ap.add_argument("--t0", type=float, default=0.0); ap.add_argument("--dur", type=float, default=None)
    ap.add_argument("--ch", type=int, default=1, choices=(1, 2))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    total = os.path.getsize(a.raw) / FS_IN
    dur = min(a.dur or total, total - a.t0)
    nblk = int(np.floor((dur - 2 * MARGIN) / BLOCK))
    L = int(round((BLOCK + 2 * MARGIN) * FS_IN))          # FFT length (26.4 M)
    M = int(round((BLOCK + 2 * MARGIN) * FS))             # cropped length (137 500)
    keep0, keepn = int(MARGIN * FS), int(BLOCK * FS)
    kc = int(round((F_RA - F_LO) * L / FS_IN))            # bin of the RA channel (sens P)
    f_c = kc * FS_IN / L                                  # exact centre used (Hz from F_LO)
    k = np.fft.fftfreq(M, 1.0 / M).astype(np.int64)       # cropped bins, FFT order
    outP = np.lib.format.open_memmap(os.path.join(a.out, "ra_P.npy"), "w+", np.complex64, (nblk * keepn,))
    outM = np.lib.format.open_memmap(os.path.join(a.out, "ra_M.npy"), "w+", np.complex64, (nblk * keepn,))
    for b in range(nblk):
        t = a.t0 + b * BLOCK                              # block start (incl. margin)
        x = raw8.read(a.raw, a.ch, t, BLOCK + 2 * MARGIN)
        if len(x) < L:
            break
        X = sfft.fft(x, workers=-1)
        yp = sfft.ifft(X[(kc + k) % L], workers=-1) * (M / L)
        zm = sfft.ifft(X[(-kc + k) % L], workers=-1) * (M / L)
        outP[b * keepn:(b + 1) * keepn] = yp[keep0:keep0 + keepn]
        outM[b * keepn:(b + 1) * keepn] = np.conj(zm[keep0:keep0 + keepn])
        if b % 30 == 0:
            print(f"  block {b}/{nblk}", flush=True)
    outP.flush(); outM.flush()
    t_start = tag_time(a.raw) + a.t0 + MARGIN
    save_meta(os.path.join(a.out, "ra_meta.json"), t_start_unix=t_start, fs=FS,
              f_center_rf_P=F_LO + f_c, f_center_rf_M=F_LO + f_c, f_ra=F_RA, n=int(nblk * keepn),
              raw=os.path.abspath(a.raw), ch=a.ch)
    print(f"{nblk} s written to {a.out} (ra_P.npy, ra_M.npy), RA offset from centre {F_RA - F_LO - f_c:+.2f} Hz")


if __name__ == "__main__":
    main()
