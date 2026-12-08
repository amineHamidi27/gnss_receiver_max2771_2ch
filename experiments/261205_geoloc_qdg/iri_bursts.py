#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Step C.2: compression of the 125 kS/s ring-alert stream (QDG pre-processing, paper eqs. 9 and 11).

Iridium simplex bursts start with an unmodulated carrier (preamble, 64 symbols = 2.56 ms): a narrowband
signal, the case where QDG works. Frames of 2.56 ms (rect window = matched to the tone), hop 1.28 ms,
FFT zero-padded to NFFT (30.5 Hz interpolation). Per frame:
  - SNR per bin = |X|^2 / noise; kept bins: SNR > -ln(PFA_BIN)                      (paper eq. 11)
  - frame kept if its best bin inside the Doppler band exceeds the frame threshold, and if it is the
    best frame within +-BURST_MS (one entry per burst)
  - FOA = best bin + parabolic interpolation (the two-step measurement)
Output (npz): t (unix), foa (Hz from the stream centre), peak SNR, compressed spectra (frame, bin, snr).

Usage: iri_bursts.py STREAM.npy META.json OUT.npz [--att dB] [--seed n]
  --att: add white noise so that the SNR drops by att dB (sensitivity curve).
"""
import argparse
import os
import sys
import numpy as np
import scipy.fft as sfft

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iri_common import load_meta

W = 320                 # 2.56 ms at 125 kS/s
HOP = 160
NFFT = 4096
DOP_MAX = 45e3          # Hz, |Doppler + offset| searched (Iridium: +-36 kHz)
PFA_BIN = 1e-3
PFA_FRAME = 1e-2
BURST_MS = 6.0


def frames_spectra(x, noise):
    n = (len(x) - W) // HOP + 1
    idx = np.arange(n)[:, None] * HOP + np.arange(W)[None, :]
    S = np.abs(sfft.fft(x[idx], n=NFFT, axis=1, workers=-1)) ** 2 / (W * noise)
    return S.astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stream"); ap.add_argument("meta"); ap.add_argument("out")
    ap.add_argument("--att", type=float, default=0.0); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--chunk", type=float, default=2.0)
    a = ap.parse_args()
    m = load_meta(a.meta)
    fs = m["fs"]
    x_all = np.load(a.stream, mmap_mode="r")
    rng = np.random.default_rng(a.seed)
    f = np.fft.fftfreq(NFFT, 1 / fs)
    band = np.abs(f) <= DOP_MAX
    nb = band.sum()
    thr_bin = -np.log(PFA_BIN)
    thr_frame = np.log(nb / PFA_FRAME)              # max of nb exponentials exceeds it with prob PFA_FRAME
    # noise power per sample: median of short-block powers (bursts are sparse)
    probe = np.asarray(x_all[: int(min(len(x_all), 20 * fs))])
    blk = np.abs(probe[: len(probe) // 64 * 64].reshape(-1, 64)) ** 2
    noise0 = np.median(blk.mean(axis=1))
    noise = noise0 * 10 ** (a.att / 10)
    T, FOA, PK, FR, BI, SN = [], [], [], [], [], []
    csz = int(a.chunk * fs)
    nfr_tot = 0
    for c0 in range(0, len(x_all) - W, csz):
        x = np.asarray(x_all[c0:c0 + csz + W], dtype=np.complex64)
        if a.att > 0:
            s = np.sqrt(noise0 * (10 ** (a.att / 10) - 1) / 2)
            x = x + (s * (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x)))).astype(np.complex64)
        S = frames_spectra(x, noise)
        S[:, ~band] = 0
        n = len(S)
        n = min(n, csz // HOP)                       # frames starting inside this chunk only
        S = S[:n]
        kmax = np.argmax(S, axis=1)
        pk = S[np.arange(n), kmax]
        cand = np.where(pk > thr_frame)[0]
        gap = int(BURST_MS * 1e-3 * fs / HOP)
        for i in cand:                               # best frame of each burst
            lo, hi = max(0, i - gap), min(n, i + gap + 1)
            if pk[i] < pk[lo:hi].max():
                continue
            k = kmax[i]
            y0, y1, y2 = S[i, (k - 1) % NFFT], S[i, k], S[i, (k + 1) % NFFT]
            den = y0 - 2 * y1 + y2
            d = 0.5 * (y0 - y2) / den if den != 0 else 0.0
            ff = (k + d) * fs / NFFT
            ff = ff - fs if ff > fs / 2 else ff
            t = m["t_start_unix"] + (c0 + i * HOP + W / 2) / fs
            j = len(T)
            T.append(t); FOA.append(ff); PK.append(pk[i])
            kb = np.where(S[i] > thr_bin)[0]
            FR.append(np.full(len(kb), j, np.int32)); BI.append(kb.astype(np.int16)); SN.append(S[i, kb])
        nfr_tot += n
    FR = np.concatenate(FR) if FR else np.zeros(0, np.int32)
    BI = np.concatenate(BI) if BI else np.zeros(0, np.int16)
    SN = np.concatenate(SN) if SN else np.zeros(0, np.float32)
    np.savez_compressed(a.out, t=np.array(T), foa=np.array(FOA), peak=np.array(PK, np.float32),
                        frame=FR, bin=BI, snr=SN, nfft=NFFT, fs=fs, thr_frame=thr_frame, thr_bin=thr_bin,
                        att=a.att, f_center_rf=m.get("f_center_rf", m.get("f_center_rf_P")))
    kept = len(SN) * 4 / max(1, len(x_all) * 8)
    print(f"{a.stream}: {len(T)} bursts from {nfr_tot} frames, {len(SN)} bins kept "
          f"({kept*100:.3f} % of the stream bytes), noise att {a.att:+.0f} dB")


if __name__ == "__main__":
    main()
